import Axios from 'axios';

export async function getNotifications() {
    try {
        const response = await Axios.get(`${import.meta.env.VITE_API_URL}/Ticket/GetAllTicketDetails`, {
            headers: {
                'Content-Type': 'application/json',
                Authorization: 'Bearer ' + localStorage.getItem('token'),
            }
        })

        return {
            data : response.data
        }

    } catch (error) {
        console.log("Error during fetching Notifications:", error)
        return {
            data : null
        }
    }
}